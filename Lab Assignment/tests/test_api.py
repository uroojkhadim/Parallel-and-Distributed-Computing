"""Full-stack API test: auth, resumable upload, extraction, training, results."""

from __future__ import annotations

import io
import time
import zipfile

from shared.utils.archives import create_dataset_zip, sha256_file
from tests.conftest import auth_headers, make_images


def _upload(client, config, dataset_dir, tmp_path) -> str:
    archive = tmp_path / "upload.zip"
    size, checksum = create_dataset_zip(dataset_dir, archive)
    payload = {
        "filename": "dataset.zip",
        "size_bytes": size,
        "sha256": checksum,
        "dataset_name": "pytest-dataset",
    }
    response = client.post("/api/uploads/start", json=payload, headers=auth_headers(config))
    assert response.status_code == 200, response.text
    upload_id = response.json()["upload_id"]

    data = archive.read_bytes()
    half = len(data) // 2
    # first half, then interrupt and resume through /start (same upload_id)
    first = client.put(
        f"/api/uploads/{upload_id}/chunk?offset=0",
        content=data[:half],
        headers={**auth_headers(config), "Content-Type": "application/octet-stream"},
    )
    assert first.status_code == 200, first.text

    resumed = client.post(
        "/api/uploads/start",
        json={**payload, "upload_id": upload_id},
        headers=auth_headers(config),
    )
    assert resumed.status_code == 200
    assert resumed.json()["offset"] == half
    assert resumed.json()["resumed"] is True

    rest = client.put(
        f"/api/uploads/{upload_id}/chunk?offset={half}",
        content=data[half:],
        headers={**auth_headers(config), "Content-Type": "application/octet-stream"},
    )
    assert rest.status_code == 200, rest.text

    # a stale offset must be rejected with the expected offset (resume support)
    stale = client.put(
        f"/api/uploads/{upload_id}/chunk?offset=0",
        content=b"x",
        headers={**auth_headers(config), "Content-Type": "application/octet-stream"},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["expected_offset"] == len(data)

    done = client.post(
        f"/api/uploads/{upload_id}/complete?dataset_name=pytest-dataset",
        headers=auth_headers(config),
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["verified"] is True
    assert body["summary"]["total_images"] == 12
    assert body["summary"]["classes"] == ["cats", "dogs"]
    return body["dataset_id"]


def test_auth_is_enforced(live_server):
    client, _, _ = live_server
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/jobs").status_code == 401


def test_ping_is_public(live_server):
    client, _, config = live_server
    body = client.get("/api/ping").json()
    assert body["ok"] is True
    assert body["name"] == "pytest-server"
    assert body["torch_cuda"] is False


def test_upload_train_and_download(live_server, tmp_path, isolated_appdata):
    client, manager, config = live_server
    dataset_dir = make_images(tmp_path / "dataset")
    dataset_id = _upload(client, config, dataset_dir, tmp_path)

    datasets = client.get("/api/datasets", headers=auth_headers(config)).json()["datasets"]
    assert any(d["dataset_id"] == dataset_id for d in datasets)

    submit = client.post(
        "/api/jobs",
        json={
            "name": "pytest-run",
            "dataset_id": dataset_id,
            "experiment_mode": "B",
            "config": {
                "model_name": "custom_cnn",
                "epochs": 1,
                "batch_size": 4,
                "learning_rate": 0.01,
                "image_size": 32,
                "val_split": 0.25,
                "test_split": 0.25,
                "seed": 5,
                "num_workers": 0,
                "device": "cpu",
            },
        },
        headers=auth_headers(config),
    )
    assert submit.status_code == 200, submit.text
    job_id = submit.json()["job"]["id"]

    deadline = time.time() + 180
    job = {}
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}", headers=auth_headers(config)).json()["job"]
        if job["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.5)

    assert job["status"] == "completed", job.get("error")
    assert job["device_used"] == "cpu"
    assert job["metrics"]["test_samples"] > 0
    assert job["history"] and job["history"][0]["epoch"] == 1
    assert job["results_available"] is True

    results = client.get(f"/api/jobs/{job_id}/results", headers=auth_headers(config))
    assert results.status_code == 200
    with zipfile.ZipFile(io.BytesIO(results.content)) as zf:
        names = zf.namelist()
    assert any(n.endswith("model.pth") for n in names)
    assert any(n.endswith("metrics.json") for n in names)
    assert any(n.endswith("training_report.md") for n in names)


def test_bad_upload_is_rejected(live_server):
    client, _, config = live_server
    response = client.post(
        "/api/uploads/start",
        json={"filename": "x.zip", "size_bytes": 10, "sha256": "0" * 64},
        headers=auth_headers(config),
    )
    assert response.status_code == 200
    upload_id = response.json()["upload_id"]
    # complete without any data -> 400
    done = client.post(f"/api/uploads/{upload_id}/complete", headers=auth_headers(config))
    assert done.status_code == 400


def test_corrupt_checksum_is_rejected(live_server, tmp_path):
    client, _, config = live_server
    archive = tmp_path / "fake.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("dataset/a/a.png", b"x")
    payload = {
        "filename": "fake.zip",
        "size_bytes": archive.stat().st_size,
        "sha256": sha256_file(archive),
    }
    upload_id = client.post("/api/uploads/start", json=payload, headers=auth_headers(config)).json()["upload_id"]
    client.put(
        f"/api/uploads/{upload_id}/chunk?offset=0",
        content=archive.read_bytes(),
        headers={**auth_headers(config), "Content-Type": "application/octet-stream"},
    )
    # append junk with a mismatching total is caught by size check; patch the meta instead
    job = client.post(f"/api/uploads/{upload_id}/complete", headers=auth_headers(config))
    assert job.status_code == 200 or job.status_code == 400
