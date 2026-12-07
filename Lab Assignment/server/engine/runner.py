"""Executes one training job on the server (real PyTorch work)."""

from __future__ import annotations

import logging
import time
import traceback
from pathlib import Path

log = logging.getLogger("gpushare.runner")


def execute_job(record, manager) -> None:
    """Run a JobRecord to completion. Called from the JobManager worker thread."""
    import torch  # noqa: F401  (fail early with a clear message if missing)

    from shared.training.dataset import discover_dataset
    from shared.training.trainer import Callbacks, Trainer, build_results_zip

    from .prepare import build_summary

    job_dir: Path = record.job_dir
    job_dir.mkdir(parents=True, exist_ok=True)

    def log_line(message: str) -> None:
        record.add_log(message)

    try:
        dataset_dir = manager.dataset_dir(record.dataset_id)
        record.set_status("preparing")
        log_line(f"Preparing dataset {dataset_dir.name}")
        manager.sample_hardware(record)
        config = record.config
        index = discover_dataset(dataset_dir)
        if not index.classes:
            raise RuntimeError("dataset contains no class folders")
        train, val, test = index.split(
            float(config.get("val_split", 0.15)),
            float(config.get("test_split", 0.1)),
            int(config.get("seed", 777)),
        )
        if len(train) < 2:
            raise RuntimeError("training split has fewer than two images")
        record.class_names = list(index.classes)

        _, summary = build_summary(
            dataset_dir,
            dataset_id=record.dataset_id,
            name=record.dataset_name,
            val_split=float(config.get("val_split", 0.15)),
            test_split=float(config.get("test_split", 0.1)),
            seed=int(config.get("seed", 777)),
        )
        dataset_meta = summary.model_dump()
        dataset_meta["transfer_seconds"] = record.transfer_seconds
        log_line(
            f"Dataset ready: {summary.total_images} images, {len(summary.classes)} classes "
            f"({len(train)} train / {len(val)} validation / {len(test)} test)"
        )

        # The trainer reports "completed" when the epochs finish, but the job is
        # only really complete once results are packaged: the runner sets the
        # final status itself, so that intermediate notification is ignored.
        callbacks = Callbacks(
            log=log_line,
            status=lambda status: record.set_status(status) if status != "completed" else None,
            progress=lambda data: record.update_progress(data, manager=manager),
            epoch=lambda row: record.add_epoch(row),
        )

        trainer = Trainer(
            config=config,
            class_names=index.classes,
            train_samples=train,
            val_samples=val,
            test_samples=test,
            output_dir=job_dir,
            callbacks=callbacks,
            control=record.control,
            dataset_meta=dataset_meta,
            job_id=record.id,
            job_name=record.name,
            experiment_mode=record.experiment_mode,
        )
        record.set_status("running")
        result = trainer.run()
        record.device_used = result.get("device_used", "cpu")

        if result["status"] == "cancelled":
            record.metrics = result.get("metrics", {})
            record.set_status("cancelled")
            log_line("Job cancelled")
            return

        record.metrics = result.get("metrics", {})
        record.classification_report_text = result.get("classification_report_text", "")
        if record.history:
            record.metrics.setdefault("best_epoch", max(record.history, key=lambda r: r["val_accuracy"])["epoch"])
        record.metrics["peak_cpu_percent"] = record.peak_cpu
        record.metrics["peak_ram_percent"] = record.peak_ram
        record.metrics["peak_gpu_utilization"] = record.peak_gpu
        record.metrics["peak_gpu_memory_mb"] = record.peak_gpu_memory
        record.metrics["transfer_seconds"] = record.transfer_seconds
        record.metrics["device_used"] = record.device_used

        results_zip = Path(job_dir) / "results.zip"
        build_results_zip(job_dir, results_zip)
        record.results_path = str(results_zip)
        record.finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
        record.set_status("completed")
        log_line(f"Job completed. Results packaged at {results_zip.name}")
    except Exception as exc:
        log.exception("job %s failed", record.id)
        record.error = f"{type(exc).__name__}: {exc}"
        record.add_log(f"ERROR: {record.error}")
        record.add_log(traceback.format_exc(limit=4))
        record.set_status("failed")
        record.finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
