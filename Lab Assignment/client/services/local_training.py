"""Experiment A: train on this client computer using its own CPU (or GPU)."""

from __future__ import annotations

import logging
import time
from pathlib import Path

log = logging.getLogger("gpushare.client.local_training")


def run_local_training(
    *,
    dataset_root: Path,
    config: dict,
    output_dir: Path,
    callbacks,
    control,
    job_name: str,
    job_id: str = "",
) -> dict:
    """Discover, split and train a dataset locally; returns real measured results."""
    from shared.training.dataset import discover_dataset
    from shared.training.trainer import Trainer

    started = time.perf_counter()
    dataset_root = Path(dataset_root)
    index = discover_dataset(dataset_root)
    if not index.classes:
        raise RuntimeError("dataset contains no class folders")
    train, val, test = index.split(
        float(config.get("val_split", 0.15)),
        float(config.get("test_split", 0.1)),
        int(config.get("seed", 777)),
    )
    if len(train) < 2:
        raise RuntimeError("training split has fewer than two images")

    dataset_meta = {
        "name": dataset_root.name,
        "classes": list(index.classes),
        "total_images": index.total_images,
        "class_counts": {k: len(v) for k, v in index.files_by_class.items()},
        "size_bytes": index.size_bytes,
        "train_count": len(train),
        "val_count": len(val),
        "test_count": len(test),
        "transfer_seconds": 0.0,
    }

    trainer = Trainer(
        config=config,
        class_names=index.classes,
        train_samples=train,
        val_samples=val,
        test_samples=test,
        output_dir=Path(output_dir),
        callbacks=callbacks,
        control=control,
        dataset_meta=dataset_meta,
        job_id=job_id,
        job_name=job_name,
        experiment_mode="A",
    )
    result = trainer.run()
    result["total_seconds"] = round(time.perf_counter() - started, 3)
    return result
