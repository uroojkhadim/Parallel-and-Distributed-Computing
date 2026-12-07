"""The real PyTorch training loop, shared by server jobs and client experiment A.

No simulated progress: every metric comes from an actual forward/backward pass,
and the execution device reported is the device PyTorch really used.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from .dataset import ImageListDataset, build_transforms
from .evaluate import evaluate_model
from .models import build_model, build_optimizer, count_parameters
from .reporting import plot_confusion_matrix, plot_history, write_reports
from .runtime import describe_torch, resolve_device

log = logging.getLogger("gpushare.trainer")


class TrainingCancelled(RuntimeError):
    pass


@dataclass
class ControlState:
    """Pause / cancel signalling shared with the UI or API control endpoint."""

    cancel: threading.Event = field(default_factory=threading.Event)
    paused: threading.Event = field(default_factory=threading.Event)

    def request_cancel(self) -> None:
        self.cancel.set()
        self.paused.clear()

    def pause(self) -> None:
        self.paused.set()

    def resume(self) -> None:
        self.paused.clear()

    @property
    def is_paused(self) -> bool:
        return self.paused.is_set()


@dataclass
class Callbacks:
    log: Callable[[str], None] = lambda message: None
    status: Callable[[str], None] = lambda status: None
    progress: Callable[[dict], None] = lambda data: None
    epoch: Callable[[dict], None] = lambda data: None


def _num_workers(requested: int) -> int:
    """DataLoader worker processes are unsafe inside a frozen GUI build."""
    if getattr(sys, "frozen", False) and os.name == "nt":
        return 0
    return max(0, int(requested))


class Trainer:
    def __init__(
        self,
        *,
        config: dict,
        class_names: Sequence[str],
        train_samples: Sequence[tuple[Path, int]],
        val_samples: Sequence[tuple[Path, int]],
        test_samples: Sequence[tuple[Path, int]],
        output_dir: Path,
        callbacks: Callbacks | None = None,
        control: ControlState | None = None,
        dataset_meta: dict | None = None,
        job_id: str = "",
        job_name: str = "training-run",
        experiment_mode: str = "D",
    ) -> None:
        self.config = dict(config)
        self.class_names = list(class_names)
        self.train_samples = list(train_samples)
        self.val_samples = list(val_samples)
        self.test_samples = list(test_samples)
        self.output_dir = Path(output_dir)
        self.cb = callbacks or Callbacks()
        self.control = control or ControlState()
        self.dataset_meta = dataset_meta or {}
        self.job_id = job_id
        self.job_name = job_name
        self.experiment_mode = experiment_mode
        self.history: list[dict] = []
        self.started_monotonic = 0.0

    # ------------------------------------------------------------------ utils
    def _check_control(self, epoch: int, total_epochs: int, batch: int, total_batches: int) -> None:
        if self.control.cancel.is_set():
            raise TrainingCancelled()
        if self.control.is_paused:
            self.cb.status("paused")
            self.cb.log("Training paused")
            while self.control.is_paused and not self.control.cancel.is_set():
                time.sleep(0.15)
            if self.control.cancel.is_set():
                raise TrainingCancelled()
            self.cb.log("Training resumed")
            self.cb.status("running")
        self._check_cancel()

    def _check_cancel(self) -> None:
        if self.control.cancel.is_set():
            raise TrainingCancelled()

    def _emit_progress(self, **kwargs) -> None:
        self.cb.progress(kwargs)

    # -------------------------------------------------------------------- run
    def run(self) -> dict:
        import torch
        from torch.utils.data import DataLoader

        self.output_dir.mkdir(parents=True, exist_ok=True)
        graphs_dir = self.output_dir / "graphs"
        graphs_dir.mkdir(parents=True, exist_ok=True)

        torch.manual_seed(int(self.config.get("seed", 777)))
        try:
            torch.cuda.manual_seed_all(int(self.config.get("seed", 777)))
        except Exception:
            pass

        choice = resolve_device(self.config.get("device", "auto"))
        if choice.warning:
            self.cb.log(choice.warning)
        self.cb.log(f"Using device: {choice.label}" + (f" ({choice.gpu_name})" if choice.gpu_name else ""))
        self.cb.status("running")

        image_size = int(self.config.get("image_size", 128))
        workers = _num_workers(int(self.config.get("num_workers", 0)))
        if workers != int(self.config.get("num_workers", 0)):
            self.cb.log("DataLoader worker processes are disabled in packaged builds; using in-process loading.")
        if not self.train_samples:
            raise RuntimeError("training split is empty: the dataset needs at least two images per class")
        if not self.val_samples:
            self.cb.log("No validation images available; validation metrics use the training split.")

        train_ds = ImageListDataset(self.train_samples, build_transforms(image_size, train=True))
        eval_ds = ImageListDataset(self.val_samples or self.train_samples, build_transforms(image_size, train=False))
        test_ds = ImageListDataset(
            self.test_samples or self.val_samples or self.train_samples,
            build_transforms(image_size, train=False),
        )
        loader_kwargs = dict(
            num_workers=workers,
            pin_memory=choice.label == "cuda",
            persistent_workers=workers > 0,
        )
        train_loader = DataLoader(train_ds, batch_size=int(self.config["batch_size"]), shuffle=True, **loader_kwargs)
        val_loader = DataLoader(eval_ds, batch_size=int(self.config["batch_size"]), shuffle=False, **loader_kwargs)
        test_loader = DataLoader(test_ds, batch_size=int(self.config["batch_size"]), shuffle=False, **loader_kwargs)

        model, model_description = build_model(
            self.config.get("model_name", "custom_cnn"),
            num_classes=len(self.class_names),
            pretrained=bool(self.config.get("pretrained", False)),
        )
        model = model.to(choice.device)
        parameters = count_parameters(model)
        self.cb.log(f"Model: {model_description} ({parameters:,} trainable parameters)")

        criterion = torch.nn.CrossEntropyLoss()
        optimizer = build_optimizer(
            self.config.get("optimizer", "adam"),
            model.parameters(),
            float(self.config.get("learning_rate", 1e-3)),
        )
        epochs = int(self.config.get("epochs", 5))
        batch_total = len(train_loader)
        best_val_accuracy = -1.0
        best_epoch = 0
        best_state = None
        epochs_without_improvement = 0
        early_stopping = bool(self.config.get("early_stopping", False))
        patience = int(self.config.get("patience", 3))
        self.started_monotonic = time.perf_counter()
        epoch_seconds: list[float] = []

        self.cb.log(
            f"Training {len(self.train_samples)} images / {len(self.val_samples)} validation images "
            f"for {epochs} epoch(s), batch size {self.config['batch_size']}"
        )

        try:
            for epoch in range(1, epochs + 1):
                self._check_control(epoch, epochs, 0, batch_total)
                epoch_started = time.perf_counter()
                model.train()
                running_loss = 0.0
                seen = 0
                correct = 0
                for batch_index, (inputs, targets) in enumerate(train_loader, start=1):
                    self._check_control(epoch, epochs, batch_index, batch_total)
                    inputs = inputs.to(choice.device, non_blocking=True)
                    targets = targets.to(choice.device, non_blocking=True)
                    optimizer.zero_grad(set_to_none=True)
                    outputs = model(inputs)
                    loss = criterion(outputs, targets)
                    loss.backward()
                    optimizer.step()

                    batch_count = int(targets.size(0))
                    seen += batch_count
                    running_loss += float(loss.item()) * batch_count
                    correct += int((outputs.argmax(dim=1) == targets).sum().item())
                    total_seconds = time.perf_counter() - self.started_monotonic
                    fraction = ((epoch - 1) + batch_index / max(batch_total, 1)) / epochs
                    eta = total_seconds / max(fraction, 1e-6) * (1 - fraction) if fraction > 0 else 0.0
                    self._emit_progress(
                        epoch=epoch,
                        total_epochs=epochs,
                        batch=batch_index,
                        total_batches=batch_total,
                        train_loss=running_loss / max(seen, 1),
                        train_accuracy=correct / max(seen, 1),
                        val_loss=self.history[-1]["val_loss"] if self.history else 0.0,
                        val_accuracy=self.history[-1]["val_accuracy"] if self.history else 0.0,
                        elapsed_seconds=total_seconds,
                        eta_seconds=eta,
                        percent=min(100.0, fraction * 100.0),
                        status="running",
                        device=choice.label,
                    )

                train_loss = running_loss / max(seen, 1)
                train_accuracy = correct / max(seen, 1)
                val_loss, val_accuracy = self._validation_pass(model, val_loader, choice.device, criterion)
                epoch_seconds.append(time.perf_counter() - epoch_started)
                elapsed = time.perf_counter() - self.started_monotonic
                avg_epoch = sum(epoch_seconds) / len(epoch_seconds)
                eta = avg_epoch * (epochs - epoch)
                record = {
                    "epoch": epoch,
                    "train_loss": round(train_loss, 6),
                    "train_accuracy": round(train_accuracy, 6),
                    "val_loss": round(val_loss, 6),
                    "val_accuracy": round(val_accuracy, 6),
                    "seconds": round(time.perf_counter() - epoch_started, 3),
                    "learning_rate": optimizer.param_groups[0]["lr"],
                    "device": choice.label,
                }
                self.history.append(record)
                self.cb.epoch(record)
                self.cb.log(
                    f"Epoch {epoch}/{epochs} - loss {train_loss:.4f} acc {train_accuracy * 100:.2f}% "
                    f"| val_loss {val_loss:.4f} val_acc {val_accuracy * 100:.2f}% ({record['seconds']:.1f}s)"
                )
                self._emit_progress(
                    epoch=epoch,
                    total_epochs=epochs,
                    batch=batch_total,
                    total_batches=batch_total,
                    train_loss=train_loss,
                    train_accuracy=train_accuracy,
                    val_loss=val_loss,
                    val_accuracy=val_accuracy,
                    elapsed_seconds=elapsed,
                    eta_seconds=eta,
                    percent=epoch / epochs * 100.0,
                    status="running",
                    device=choice.label,
                )

                if val_accuracy > best_val_accuracy:
                    best_val_accuracy = val_accuracy
                    best_epoch = epoch
                    best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
                    epochs_without_improvement = 0
                    self._save_checkpoint(model, self.class_names, self.config, self.output_dir / "best.pth")
                else:
                    epochs_without_improvement += 1
                    if early_stopping and epochs_without_improvement >= patience:
                        self.cb.log(
                            f"Early stopping at epoch {epoch}: no validation improvement for {patience} epoch(s)"
                        )
                        break
                self._save_checkpoint(model, self.class_names, self.config, self.output_dir / "last.pth")
        except TrainingCancelled:
            self.cb.log("Training cancelled by user")
            self.cb.status("cancelled")
            return {
                "status": "cancelled",
                "device_used": choice.label,
                "device_label": choice.gpu_name or choice.label,
                "history": self.history,
                "error": None,
                "metrics": {
                    "training_seconds": round(time.perf_counter() - self.started_monotonic, 3),
                    "parameters": parameters,
                },
            }

        training_seconds = time.perf_counter() - self.started_monotonic
        if best_state is not None:
            model.load_state_dict(best_state)
            model.to(choice.device)
        self.cb.log(f"Evaluating best model (epoch {best_epoch}) on the test split")
        test_result = evaluate_model(model, test_loader, choice.device, self.class_names)
        tests_per_second = (
            test_result["samples"] / test_result["seconds"] if test_result["seconds"] > 0 else 0.0
        )

        torch_info = describe_torch()
        cpu_model = _cpu_model()
        final = self.history[-1] if self.history else {}
        metrics = {
            "final_train_accuracy": final.get("train_accuracy", 0.0),
            "best_val_accuracy": max((h["val_accuracy"] for h in self.history), default=0.0),
            "final_train_loss": final.get("train_loss", 0.0),
            "final_val_loss": final.get("val_loss", 0.0),
            "val_accuracy": final.get("val_accuracy", 0.0),
            "test_accuracy": test_result["accuracy"],
            "test_loss": test_result["loss"],
            "test_samples": test_result["samples"],
            "testing_seconds": round(test_result["seconds"], 3),
            "training_seconds": round(training_seconds, 3),
            "images_per_second": round(tests_per_second, 1),
            "parameters": parameters,
            "confusion_matrix": test_result["confusion_matrix"],
            "classification_report": test_result["classification_report"],
            "classification_report_text": test_result["classification_report_text"],
            "best_epoch": best_epoch,
            "epochs_completed": len(self.history),
            "device_used": choice.label,
            "gpu_name": choice.gpu_name,
            "torch_version": torch_info["version"],
            "cuda_build": torch_info["cuda_build"],
            "cuda_available": torch_info["cuda_available"],
            "batch_size": self.config.get("batch_size"),
            "image_size": self.config.get("image_size"),
            "model_description": model_description,
        }
        hardware = {
            "device_in_use": choice.label,
            "gpu_name": choice.gpu_name,
            "cpu_model": cpu_model,
            "cpu_cores": os.cpu_count(),
            "torch_version": torch_info["version"],
            "cuda_build": torch_info["cuda_build"],
            "cuda_available": torch_info["cuda_available"],
        }
        meta = {
            "app_version": "1.0.0",
            "job_id": self.job_id,
            "job_name": self.job_name,
            "experiment_mode": self.experiment_mode,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "config": self.config,
            "dataset": self.dataset_meta,
            "hardware": hardware,
            "metrics": {k: v for k, v in metrics.items() if k not in ("confusion_matrix",)},
            "history": self.history,
            "transfer_seconds": self.dataset_meta.get("transfer_seconds", 0.0),
        }
        self.cb.log("Generating graphs and reports")
        graph_paths = plot_history(self.history, graphs_dir)
        if metrics["confusion_matrix"]:
            cm_path = plot_confusion_matrix(
                metrics["confusion_matrix"], self.class_names, graphs_dir / "confusion_matrix.png"
            )
            if cm_path:
                graph_paths.append(cm_path)
        md_path, html_path = write_reports(meta, self.output_dir, graph_paths)

        model_path = self.output_dir / "model.pth"
        self._save_checkpoint(model, self.class_names, self.config, model_path)
        (self.output_dir / "config.json").write_text(
            json.dumps(
                {
                    "job_id": self.job_id,
                    "job_name": self.job_name,
                    "model_name": self.config.get("model_name"),
                    "classes": self.class_names,
                    "image_size": image_size,
                    "config": self.config,
                    "metrics": meta["metrics"],
                    "hardware": hardware,
                },
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )
        _write_history_csv(self.history, self.output_dir / "history.csv")
        self.cb.log(f"Test accuracy {test_result['accuracy'] * 100:.2f}%, loss {test_result['loss']:.4f}")
        self.cb.status("completed")

        return {
            "status": "completed",
            "device_used": choice.label,
            "device_label": choice.gpu_name or choice.label,
            "history": self.history,
            "metrics": {k: v for k, v in metrics.items() if k != "classification_report_text"},
            "classification_report_text": test_result["classification_report_text"],
            "artifacts": {
                "model": str(model_path),
                "config": str(self.output_dir / "config.json"),
                "report_markdown": md_path,
                "report_html": html_path,
                "graphs": graph_paths,
                "history_csv": str(self.output_dir / "history.csv"),
            },
            "error": None,
        }

    # ----------------------------------------------------------------- helpers
    def _validation_pass(self, model, loader, device, criterion) -> tuple[float, float]:
        import torch

        model.eval()
        total_loss = 0.0
        seen = 0
        correct = 0
        with torch.no_grad():
            for inputs, targets in loader:
                self._check_cancel()
                inputs = inputs.to(device, non_blocking=True)
                targets = targets.to(device, non_blocking=True)
                outputs = model(inputs)
                loss = criterion(outputs, targets)
                count = int(targets.size(0))
                seen += count
                total_loss += float(loss.item()) * count
                correct += int((outputs.argmax(dim=1) == targets).sum().item())
        if seen == 0:
            return 0.0, 0.0
        return total_loss / seen, correct / seen

    @staticmethod
    def _save_checkpoint(model, class_names, config, path: Path) -> None:
        import torch

        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
                "classes": list(class_names),
                "model_name": config.get("model_name", "custom_cnn"),
                "image_size": config.get("image_size", 128),
                "config": config,
            },
            path,
        )


def _cpu_model() -> str:
    try:
        import platform

        return platform.processor() or platform.machine()
    except Exception:
        return "unknown"


def _write_history_csv(history: Sequence[dict], path: Path) -> None:
    if not history:
        return
    columns = ["epoch", "train_loss", "train_accuracy", "val_loss", "val_accuracy", "seconds"]
    lines = [",".join(columns)]
    for row in history:
        lines.append(",".join(str(row.get(c, "")) for c in columns))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_training(**kwargs) -> dict:
    return Trainer(**kwargs).run()


def load_saved_model(model_path: Path, device: str = "cpu"):
    """Load a GPUShare checkpoint for inference (used by the client results view)."""
    import torch

    from .models import build_model

    payload = torch.load(model_path, map_location=device, weights_only=False)
    model, _ = build_model(payload.get("model_name", "custom_cnn"), len(payload["classes"]))
    model.load_state_dict(payload["state_dict"])
    model.eval()
    model.to(device)
    return model, payload


def build_results_zip(job_dir: Path, zip_path: Path) -> Path:
    """Package model, reports, graphs and metrics into one ZIP."""
    job_dir = Path(job_dir)
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(job_dir.rglob("*")):
            if path.is_dir() or path == zip_path:
                continue
            relative = path.relative_to(job_dir)
            if relative.parts and relative.parts[0] == "checkpoints":
                continue
            zf.write(path, relative.as_posix())
    return zip_path
