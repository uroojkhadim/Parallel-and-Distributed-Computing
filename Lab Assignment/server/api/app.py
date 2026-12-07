"""FastAPI application exposed by GPUShare Server."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import socket
import time
import uuid
from pathlib import Path

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse, JSONResponse

from shared.networking.protocol import MAX_CHUNK_SIZE
from shared.schemas.models import JobControlRequest, JobSubmitRequest, TrainingConfig, UploadStartRequest
from shared.training.runtime import describe_torch
from shared.utils.archives import UnsafeArchiveError, safe_extract_zip, sha256_file
from shared.utils.paths import APP_VERSION

from ..engine.prepare import build_summary, normalise_extracted_root, write_manifest
from ..services.jobs import SAFE_ID, JobManager
from .auth import TokenAuth

log = logging.getLogger("gpushare.api")

TERMINAL_STATUSES = {"completed", "failed", "cancelled"}


def create_app(manager: JobManager, config) -> FastAPI:
    auth = TokenAuth(lambda: config.token if config.auth_required else "")
    require_token = auth.header_dependency()

    app = FastAPI(
        title="GPUShare Server API",
        version=APP_VERSION,
        description="LAN-based remote AI computing platform — server API",
    )
    app.state.manager = manager
    app.state.config = config

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    # ---------------------------------------------------------------- metadata
    @app.get("/api/ping")
    def ping(request: Request) -> dict:
        manager.touch_client(client_ip(request))
        info = describe_torch()
        try:
            datasets = len(manager.list_datasets())
        except Exception:
            datasets = 0
        return {
            "ok": True,
            "name": config.name,
            "version": APP_VERSION,
            "gpu_name": info["gpu_name"] or "CPU",
            "torch_cuda": info["cuda_available"],
            "device_count": info["device_count"],
            "datasets": datasets,
            "auth_required": config.auth_required,
        }

    @app.get("/api/status", dependencies=[Depends(require_token)])
    def server_status(request: Request) -> dict:
        manager.touch_client(client_ip(request))
        info = describe_torch()
        return {
            "name": config.name,
            "hostname": socket.gethostname(),
            "ip": config.local_ip(),
            "port": config.port,
            "version": APP_VERSION,
            "auth_required": config.auth_required,
            "running": True,
            "gpu_name": info["gpu_name"] or "CPU",
            "torch_cuda": info["cuda_available"],
            "queue_length": manager.queue_length(),
            "active_jobs": manager.active_count(),
            "connected_clients": manager.connected_clients(),
            "hardware": manager.hardware_snapshot(),
            "storage": str(manager.storage),
        }

    @app.get("/api/hardware", dependencies=[Depends(require_token)])
    def hardware() -> dict:
        return manager.hardware_snapshot()

    # ------------------------------------------------------------------ uploads
    def upload_dir(upload_id: str) -> Path:
        if not SAFE_ID.match(upload_id or ""):
            raise HTTPException(status_code=400, detail="invalid upload id")
        return manager.uploads_dir / upload_id

    def read_upload_meta(path: Path) -> dict:
        meta_path = path / "meta.json"
        if not meta_path.exists():
            raise HTTPException(status_code=404, detail="upload session not found")
        return json.loads(meta_path.read_text(encoding="utf-8"))

    @app.post("/api/uploads/start", dependencies=[Depends(require_token)])
    def start_upload(payload: UploadStartRequest) -> dict:
        if payload.size_bytes > config.max_dataset_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"archive is {payload.size_bytes / 1024**3:.2f} GB, above the configured limit of "
                    f"{config.max_dataset_gb:.1f} GB"
                ),
            )
        upload_id = payload.upload_id if payload.upload_id and SAFE_ID.match(payload.upload_id) else uuid.uuid4().hex
        directory = upload_dir(upload_id)
        directory.mkdir(parents=True, exist_ok=True)
        part = directory / "data.part"
        meta_path = directory / "meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("sha256") != payload.sha256:
                # different file reusing the id: start over
                part.unlink(missing_ok=True)
                meta = None
            else:
                offset = part.stat().st_size if part.exists() else 0
                return {
                    "upload_id": upload_id,
                    "offset": offset,
                    "chunk_size": MAX_CHUNK_SIZE,
                    "resumed": True,
                }
        part.touch(exist_ok=True)
        meta = {
            "upload_id": upload_id,
            "filename": payload.filename,
            "size_bytes": payload.size_bytes,
            "sha256": payload.sha256,
            "dataset_name": payload.dataset_name,
            "created_at": time.time(),
            "first_chunk_at": None,
        }
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        log.info("upload %s started: %s (%s bytes)", upload_id, payload.filename, payload.size_bytes)
        return {"upload_id": upload_id, "offset": 0, "chunk_size": MAX_CHUNK_SIZE, "resumed": False}

    @app.get("/api/uploads/{upload_id}", dependencies=[Depends(require_token)])
    def upload_status(upload_id: str) -> dict:
        directory = upload_dir(upload_id)
        meta = read_upload_meta(directory)
        part = directory / "data.part"
        return {
            "upload_id": upload_id,
            "offset": part.stat().st_size if part.exists() else 0,
            "size_bytes": meta["size_bytes"],
            "complete": False,
        }

    @app.put("/api/uploads/{upload_id}/chunk", dependencies=[Depends(require_token)])
    async def upload_chunk(
        upload_id: str,
        request: Request,
        offset: int = Query(..., ge=0),
    ) -> dict:
        directory = upload_dir(upload_id)
        meta = read_upload_meta(directory)
        part = directory / "data.part"
        current = part.stat().st_size if part.exists() else 0
        if offset != current:
            raise HTTPException(
                status_code=409,
                detail={"message": "offset mismatch", "expected_offset": current},
            )
        received = 0
        with open(part, "ab") as sink:
            async for block in request.stream():
                if not block:
                    continue
                sink.write(block)
                received += len(block)
                if current + received > meta["size_bytes"]:
                    sink.close()
            sink.flush()
            os.fsync(sink.fileno())
        new_size = part.stat().st_size
        if meta.get("first_chunk_at") is None and received:
            meta["first_chunk_at"] = time.time()
            (directory / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return {"upload_id": upload_id, "offset": new_size, "received": received}

    @app.post("/api/uploads/{upload_id}/complete", dependencies=[Depends(require_token)])
    def complete_upload(
        upload_id: str,
        dataset_name: str = Query("dataset", max_length=120),
        val_split: float = Query(0.15, ge=0.01, le=0.5),
        test_split: float = Query(0.1, ge=0.0, le=0.5),
        seed: int = Query(777, ge=0),
    ) -> dict:
        directory = upload_dir(upload_id)
        meta = read_upload_meta(directory)
        part = directory / "data.part"
        if not part.exists():
            raise HTTPException(status_code=400, detail="upload has no data")
        size = part.stat().st_size
        if size != meta["size_bytes"]:
            raise HTTPException(
                status_code=400,
                detail=f"incomplete upload: {size} of {meta['size_bytes']} bytes received",
            )
        checksum = sha256_file(part)
        if checksum != meta["sha256"]:
            raise HTTPException(
                status_code=400,
                detail="checksum mismatch: the archive was corrupted during transfer; please retry",
            )
        dataset_id = uuid.uuid4().hex
        staging = manager.datasets_dir / f".staging-{dataset_id}"
        final_dir = manager.datasets_dir / dataset_id
        try:
            staging.mkdir(parents=True, exist_ok=True)
            safe_extract_zip(part, staging)
            root = normalise_extracted_root(staging)
            root.rename(final_dir)
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            _, summary = build_summary(
                final_dir,
                dataset_id=dataset_id,
                name=dataset_name or meta.get("dataset_name") or "dataset",
                val_split=val_split,
                test_split=test_split,
                seed=seed,
            )
            write_manifest(final_dir, summary, meta.get("filename", ""))
        except UnsafeArchiveError as exc:
            shutil.rmtree(staging, ignore_errors=True)
            shutil.rmtree(final_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail=f"unsafe archive rejected: {exc}") from exc
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            shutil.rmtree(final_dir, ignore_errors=True)
            log.exception("dataset extraction failed")
            raise HTTPException(status_code=500, detail=f"dataset extraction failed: {exc}") from exc

        first = meta.get("first_chunk_at") or meta.get("created_at") or time.time()
        receive_seconds = max(0.0, time.time() - float(first))
        shutil.rmtree(directory, ignore_errors=True)
        log.info("dataset %s stored (%s images) in %.1fs", dataset_id, summary.total_images, receive_seconds)
        return {
            "dataset_id": dataset_id,
            "summary": summary.model_dump(),
            "receive_seconds": round(receive_seconds, 3),
            "verified": True,
        }

    @app.delete("/api/uploads/{upload_id}", dependencies=[Depends(require_token)])
    def cancel_upload(upload_id: str) -> dict:
        directory = upload_dir(upload_id)
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)
        return {"cancelled": True}

    # ------------------------------------------------------------------ datasets
    @app.get("/api/datasets", dependencies=[Depends(require_token)])
    def list_datasets() -> dict:
        return {"datasets": manager.list_datasets()}

    @app.delete("/api/datasets/{dataset_id}", dependencies=[Depends(require_token)])
    def delete_dataset(dataset_id: str) -> dict:
        return {"deleted": manager.delete_dataset(dataset_id)}

    # ---------------------------------------------------------------------- jobs
    @app.post("/api/jobs", dependencies=[Depends(require_token)])
    def submit_job(payload: JobSubmitRequest) -> dict:
        try:
            payload.config.validate_choices()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            manager.dataset_dir(payload.dataset_id)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not config.allow_cpu_jobs and payload.config.device == "cpu":
            raise HTTPException(status_code=403, detail="CPU jobs are disabled on this server")
        transfer_seconds = float((payload.transfer_info or {}).get("transfer_seconds") or 0.0)
        record = manager.submit(
            name=payload.name or "training-run",
            dataset_id=payload.dataset_id,
            dataset_name=str((payload.transfer_info or {}).get("dataset_name") or "dataset"),
            config=payload.config.model_dump(),
            experiment_mode=payload.experiment_mode,
            notes=payload.notes,
            transfer_seconds=transfer_seconds,
        )
        return {"job": record.snapshot(queue_position=manager.queue_length())}

    @app.get("/api/jobs", dependencies=[Depends(require_token)])
    def list_jobs(request: Request) -> dict:
        manager.touch_client(client_ip(request))
        return {"jobs": manager.list_jobs()}

    @app.get("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
    def get_job(job_id: str) -> dict:
        if not SAFE_ID.match(job_id or ""):
            raise HTTPException(status_code=400, detail="invalid job id")
        record = manager.get(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail="job not found")
        return {"job": record.snapshot()}

    @app.post("/api/jobs/{job_id}/control", dependencies=[Depends(require_token)])
    def control_job(job_id: str, payload: JobControlRequest) -> dict:
        if not SAFE_ID.match(job_id or ""):
            raise HTTPException(status_code=400, detail="invalid job id")
        ok, message = manager.control(job_id, payload.action)
        if not ok:
            raise HTTPException(status_code=409, detail=message)
        return {"ok": True, "message": message, "job": manager.get(job_id).snapshot()}

    @app.delete("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
    def delete_job(job_id: str) -> dict:
        if not SAFE_ID.match(job_id or ""):
            raise HTTPException(status_code=400, detail="invalid job id")
        if not manager.remove(job_id):
            raise HTTPException(status_code=409, detail="job is running or does not exist")
        return {"deleted": True}

    @app.get("/api/jobs/{job_id}/results", dependencies=[Depends(require_token)])
    def download_results(job_id: str):
        if not SAFE_ID.match(job_id or ""):
            raise HTTPException(status_code=400, detail="invalid job id")
        record = manager.get(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail="job not found")
        if not record.results_available:
            raise HTTPException(status_code=404, detail="results are not available for this job")
        return FileResponse(
            record.results_path,
            media_type="application/zip",
            filename=f"gpushare_{job_id[:8]}_results.zip",
        )

    # ----------------------------------------------------------------- websocket
    @app.websocket("/ws/jobs/{job_id}")
    async def job_socket(websocket: WebSocket, job_id: str, token: str | None = Query(default=None)) -> None:
        if not auth.ws_token_valid(token):
            await websocket.close(code=4401, reason="invalid token")
            return
        record = manager.get(job_id) if SAFE_ID.match(job_id or "") else None
        if record is None:
            await websocket.close(code=4404, reason="job not found")
            return
        await websocket.accept()
        manager.touch_client(websocket.client.host if websocket.client else "unknown")
        try:
            while True:
                record = manager.get(job_id)
                if record is None:
                    await websocket.send_json({"type": "job_deleted", "job_id": job_id})
                    break
                snapshot = record.snapshot()
                stats = manager.sample_hardware(record if record.status in ("running", "paused", "preparing") else None)
                snapshot["hardware"].update({k: v for k, v in stats.items() if k != "device_in_use"})
                await websocket.send_json(
                    {
                        "type": "job_update",
                        "job": snapshot,
                        "server_time": time.time(),
                        "queue_length": manager.queue_length(),
                    }
                )
                if record.status in TERMINAL_STATUSES:
                    await asyncio.sleep(0.4)
                    snapshot = record.snapshot()
                    await websocket.send_json({"type": "job_update", "job": snapshot, "server_time": time.time()})
                    break
                await asyncio.sleep(0.75)
        except WebSocketDisconnect:
            pass
        except Exception:
            log.debug("websocket for job %s closed", job_id, exc_info=True)
        finally:
            try:
                await websocket.close()
            except Exception:
                pass

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled API error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    return app
