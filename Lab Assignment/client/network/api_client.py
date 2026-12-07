"""HTTP client for the GPUShare Server API (requests-based, thread-safe)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Callable, Optional

import requests

from shared.networking.protocol import TOKEN_HEADER, ws_url


class ApiError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, detail=None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class ApiClient:
    def __init__(self, host: str, port: int, token: str = "", timeout: float = 15.0) -> None:
        self.host = host
        self.port = int(port)
        self.token = token or ""
        self.timeout = timeout
        self._session = requests.Session()
        self._session_lock = threading.Lock()

    # ------------------------------------------------------------------ basics
    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def ws_job_url(self, job_id: str) -> str:
        return ws_url(self.host, self.port, f"/ws/jobs/{job_id}", self.token)

    def _headers(self) -> dict:
        return {TOKEN_HEADER: self.token} if self.token else {}

    def _request(self, method: str, path: str, *, timeout: float | None = None, **kwargs):
        url = f"{self.base_url}{path}"
        try:
            with self._session_lock:
                response = self._session.request(
                    method,
                    url,
                    headers=self._headers(),
                    timeout=timeout or self.timeout,
                    **kwargs,
                )
        except requests.exceptions.ConnectTimeout as exc:
            raise ApiError(f"Connection to {self.host}:{self.port} timed out") from exc
        except requests.exceptions.ConnectionError as exc:
            raise ApiError(
                f"Cannot reach GPUShare Server at {self.host}:{self.port}. "
                "Check the IP address, that the server is running and the firewall rules."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise ApiError(str(exc)) from exc

        if response.status_code >= 400:
            detail = None
            message = f"HTTP {response.status_code}"
            try:
                payload = response.json()
                detail = payload.get("detail", payload)
                if isinstance(detail, dict) and "message" in detail:
                    message = str(detail["message"])
                    if detail.get("expected_offset") is not None:
                        raise ApiError(message, response.status_code, detail)
                else:
                    message = str(detail)
            except ValueError:
                message = response.text[:300] or message
            if response.status_code == 401:
                message = "Pairing token rejected. Enter the token shown in GPUShare Server."
            raise ApiError(message, response.status_code, detail)
        return response

    def _json(self, method: str, path: str, **kwargs) -> dict:
        response = self._request(method, path, **kwargs)
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError:
            return {"raw": response.text}

    # ------------------------------------------------------------------ status
    def ping(self, timeout: float = 4.0) -> dict:
        return self._json("GET", "/api/ping", timeout=timeout)

    def status(self) -> dict:
        return self._json("GET", "/api/status")

    def hardware(self) -> dict:
        return self._json("GET", "/api/hardware")

    def datasets(self) -> list[dict]:
        return self._json("GET", "/api/datasets").get("datasets", [])

    # ----------------------------------------------------------------- uploads
    def start_upload(self, *, upload_id: str, filename: str, size_bytes: int, sha256: str, dataset_name: str) -> dict:
        return self._json(
            "POST",
            "/api/uploads/start",
            json={
                "upload_id": upload_id,
                "filename": filename,
                "size_bytes": int(size_bytes),
                "sha256": sha256,
                "dataset_name": dataset_name,
            },
            timeout=30,
        )

    def upload_status(self, upload_id: str) -> dict:
        return self._json("GET", f"/api/uploads/{upload_id}")

    def put_chunk(self, upload_id: str, offset: int, data: bytes, timeout: float = 120.0) -> dict:
        return self._json(
            "PUT",
            f"/api/uploads/{upload_id}/chunk",
            params={"offset": int(offset)},
            data=data,
            headers={**self._headers(), "Content-Type": "application/octet-stream"},
            timeout=timeout,
        )

    def complete_upload(
        self, upload_id: str, dataset_name: str, val_split: float, test_split: float, seed: int
    ) -> dict:
        return self._json(
            "POST",
            f"/api/uploads/{upload_id}/complete",
            params={
                "dataset_name": dataset_name,
                "val_split": val_split,
                "test_split": test_split,
                "seed": seed,
            },
            timeout=900,
        )

    def cancel_upload(self, upload_id: str) -> dict:
        return self._json("DELETE", f"/api/uploads/{upload_id}")

    # -------------------------------------------------------------------- jobs
    def submit_job(
        self,
        *,
        name: str,
        dataset_id: str,
        config: dict,
        experiment_mode: str,
        transfer_info: dict,
        notes: str = "",
    ) -> dict:
        return self._json(
            "POST",
            "/api/jobs",
            json={
                "name": name,
                "dataset_id": dataset_id,
                "config": config,
                "experiment_mode": experiment_mode,
                "transfer_info": transfer_info,
                "notes": notes,
            },
            timeout=30,
        )

    def list_jobs(self) -> list[dict]:
        return self._json("GET", "/api/jobs").get("jobs", [])

    def get_job(self, job_id: str) -> dict:
        return self._json("GET", f"/api/jobs/{job_id}").get("job", {})

    def control_job(self, job_id: str, action: str) -> dict:
        return self._json("POST", f"/api/jobs/{job_id}/control", json={"action": action})

    def delete_job(self, job_id: str) -> dict:
        return self._json("DELETE", f"/api/jobs/{job_id}")

    def delete_dataset(self, dataset_id: str) -> dict:
        return self._json("DELETE", f"/api/datasets/{dataset_id}")

    def download_results(
        self,
        job_id: str,
        destination: Path,
        progress: Optional[Callable[[int, int], None]] = None,
        cancel: Optional[Callable[[], bool]] = None,
    ) -> Path:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        url = f"{self.base_url}/api/jobs/{job_id}/results"
        try:
            with self._session_lock:
                response = self._session.get(
                    url, headers=self._headers(), timeout=120, stream=True
                )
        except requests.exceptions.RequestException as exc:
            raise ApiError(f"Download failed: {exc}") from exc
        if response.status_code >= 400:
            raise ApiError(f"HTTP {response.status_code}: results are not available", response.status_code)
        total = int(response.headers.get("content-length") or 0)
        received = 0
        with open(destination, "wb") as handle:
            for block in response.iter_content(chunk_size=1024 * 256):
                if cancel is not None and cancel():
                    handle.close()
                    destination.unlink(missing_ok=True)
                    raise ApiError("download cancelled")
                if not block:
                    continue
                handle.write(block)
                received += len(block)
                if progress is not None:
                    progress(received, total)
        return destination

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:
            pass

    def __repr__(self) -> str:  # pragma: no cover
        return f"ApiClient({self.host}:{self.port})"


def short_error(exc: Exception) -> str:
    if isinstance(exc, ApiError):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


def parse_error_body(text: str) -> dict:  # pragma: no cover - helper for debugging
    try:
        return json.loads(text)
    except Exception:
        return {}
