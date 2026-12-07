"""Dataset archiving + resumable chunked upload (no Qt, unit-testable)."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable

from shared.networking.protocol import MAX_CHUNK_SIZE
from shared.utils.archives import create_dataset_zip

from .api_client import ApiClient, ApiError

log = logging.getLogger("gpushare.client.transfer")


class UploadCancelled(RuntimeError):
    pass


class DatasetTransfer:
    def __init__(
        self,
        api: ApiClient,
        dataset_root: Path,
        dataset_name: str,
        archive_dir: Path,
        val_split: float,
        test_split: float,
        seed: int,
    ) -> None:
        self.api = api
        self.dataset_root = Path(dataset_root)
        self.dataset_name = dataset_name
        self.archive_dir = Path(archive_dir)
        self.val_split = val_split
        self.test_split = test_split
        self.seed = seed

    def run(
        self,
        on_progress: Callable[[str, float, str, float], None] | None = None,
        cancel: Callable[[], bool] | None = None,
    ) -> dict:
        """Archive the dataset, upload it with resume, then finalise on the server."""
        started = time.perf_counter()

        def progress(phase: str, percent: float, detail: str, speed: float = 0.0) -> None:
            if on_progress is not None:
                on_progress(phase, max(0.0, min(100.0, percent)), detail, speed)

        def cancelled() -> bool:
            return bool(cancel and cancel())

        progress("archiving", 0.0, "Creating dataset archive…")
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = self.archive_dir / f"{self.dataset_root.name}.zip"
        archive_started = time.perf_counter()

        def archive_progress(done: int, total: int, speed_text: str) -> None:
            percent = (done / total * 100.0) if total else 0.0
            progress("archiving", percent, f"Archiving {percent:.0f}% ({speed_text})", 0.0)

        size_bytes, checksum = create_dataset_zip(
            self.dataset_root, archive_path, archive_progress, cancel
        )
        archive_seconds = time.perf_counter() - archive_started
        if cancelled():
            archive_path.unlink(missing_ok=True)
            raise UploadCancelled("cancelled before upload")
        progress("connecting", 0.0, f"Archive ready ({size_bytes / 1024**2:.1f} MB), opening upload session")

        # Deterministic id derived from the archive hash enables resume after restarts.
        upload_id = checksum[:32]
        start = self.api.start_upload(
            upload_id=upload_id,
            filename=archive_path.name,
            size_bytes=size_bytes,
            sha256=checksum,
            dataset_name=self.dataset_name,
        )
        offset = int(start.get("offset") or 0)
        chunk_size = int(start.get("chunk_size") or MAX_CHUNK_SIZE)
        if start.get("resumed") and offset:
            progress("uploading", offset / max(size_bytes, 1) * 100.0, f"Resuming upload at {offset / 1024**2:.1f} MB")

        transfer_started = time.perf_counter()
        bytes_sent = offset
        with open(archive_path, "rb") as handle:
            handle.seek(offset)
            while True:
                if cancelled():
                    raise UploadCancelled("upload cancelled")
                block = handle.read(chunk_size)
                if not block:
                    break
                attempts = 0
                while True:
                    try:
                        result = self.api.put_chunk(upload_id, offset, block)
                        break
                    except ApiError as exc:
                        if exc.status_code == 409 and isinstance(exc.detail, dict):
                            server_offset = int(exc.detail.get("expected_offset") or 0)
                            log.warning("upload offset drift, resuming at %s", server_offset)
                            offset = server_offset
                            handle.seek(offset)
                            block = handle.read(chunk_size)
                            if not block:
                                result = {"offset": offset}
                                break
                            continue
                        attempts += 1
                        if attempts >= 3:
                            raise
                        time.sleep(1.0 * attempts)
                offset = int(result.get("offset") or offset + len(block))
                bytes_sent = offset
                elapsed = max(time.perf_counter() - transfer_started, 1e-6)
                speed = (bytes_sent - (start.get("offset") or 0)) / elapsed
                remaining = max(size_bytes - offset, 0) / speed if speed > 0 else 0.0
                percent = offset / max(size_bytes, 1) * 100.0
                detail = (
                    f"{offset / 1024**2:.1f} / {size_bytes / 1024**2:.1f} MB · "
                    f"{speed / 1024**2:.1f} MB/s · ETA {remaining:.0f}s"
                )
                progress("uploading", percent, detail, speed)

        transfer_seconds = time.perf_counter() - transfer_started
        progress("validating", 99.0, "Verifying checksum and extracting dataset on the server…")
        completed = self.api.complete_upload(
            upload_id, self.dataset_name, self.val_split, self.test_split, self.seed
        )
        total_seconds = time.perf_counter() - started
        avg_speed = size_bytes / transfer_seconds if transfer_seconds > 0 else 0.0
        progress("done", 100.0, "Upload complete", avg_speed)
        try:
            archive_path.unlink()
        except OSError:
            pass
        return {
            "dataset_id": completed["dataset_id"],
            "summary": completed["summary"],
            "verified": bool(completed.get("verified")),
            "archive_bytes": size_bytes,
            "archive_seconds": round(archive_seconds, 2),
            "transfer_seconds": round(transfer_seconds, 2),
            "receive_seconds": completed.get("receive_seconds", transfer_seconds),
            "average_speed_bps": round(avg_speed, 1),
            "total_seconds": round(total_seconds, 2),
            "sha256": checksum,
        }
