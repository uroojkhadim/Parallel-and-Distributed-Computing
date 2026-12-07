"""Real PyTorch training: artifacts, cancellation and result packaging."""

from __future__ import annotations

import zipfile

from shared.training.dataset import discover_dataset
from shared.training.trainer import Callbacks, ControlState, Trainer, build_results_zip


def _config(**overrides) -> dict:
    base = {
        "model_name": "custom_cnn",
        "epochs": 1,
        "batch_size": 4,
        "learning_rate": 0.01,
        "optimizer": "adam",
        "image_size": 32,
        "val_split": 0.25,
        "test_split": 0.25,
        "seed": 11,
        "num_workers": 0,
        "early_stopping": False,
        "patience": 3,
        "device": "cpu",
        "pretrained": False,
    }
    base.update(overrides)
    return base


def test_training_produces_all_artifacts(tmp_path, tiny_dataset):
    index = discover_dataset(tiny_dataset)
    train, val, test = index.split(0.25, 0.25, 11)
    logs: list[str] = []
    epochs: list[dict] = []
    out = tmp_path / "job"

    trainer = Trainer(
        config=_config(),
        class_names=index.classes,
        train_samples=train,
        val_samples=val,
        test_samples=test,
        output_dir=out,
        callbacks=Callbacks(log=logs.append, epoch=epochs.append),
        job_id="a" * 32,
        job_name="unit-test",
        experiment_mode="B",
    )
    result = trainer.run()

    assert result["status"] == "completed"
    assert result["device_used"] == "cpu"
    assert len(epochs) == 1
    assert 0.0 <= result["metrics"]["test_accuracy"] <= 1.0
    assert result["metrics"]["parameters"] > 0
    assert "precision" in result["classification_report_text"].lower()

    for name in (
        "model.pth",
        "best.pth",
        "last.pth",
        "config.json",
        "history.csv",
        "metrics.json",
        "training_report.md",
        "training_report.html",
    ):
        assert (out / name).exists(), name
    assert (out / "graphs" / "history.png").exists()
    assert (out / "graphs" / "confusion_matrix.png").exists()

    archive = out / "results.zip"
    build_results_zip(out, archive)
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
    assert any(n.endswith("model.pth") for n in names)
    assert any(n.endswith("training_report.html") for n in names)
    assert any("confusion_matrix" in n for n in names)


def test_cancellation_stops_before_training(tmp_path, tiny_dataset):
    index = discover_dataset(tiny_dataset)
    train, val, test = index.split(0.25, 0.25, 11)
    control = ControlState()
    control.request_cancel()
    trainer = Trainer(
        config=_config(epochs=3),
        class_names=index.classes,
        train_samples=train,
        val_samples=val,
        test_samples=test,
        output_dir=tmp_path / "cancelled",
        control=control,
    )
    result = trainer.run()
    assert result["status"] == "cancelled"
    assert result["history"] == []


def test_pause_gate_reports_paused_state():
    control = ControlState()
    control.pause()
    assert control.is_paused
    control.resume()
    assert not control.is_paused
