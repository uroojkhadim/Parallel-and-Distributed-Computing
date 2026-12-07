"""Client-side dataset analysis: structure, validation, statistics and splits."""

from __future__ import annotations

import logging
import random
from pathlib import Path

from shared.training.dataset import (
    dataset_statistics,
    discover_dataset,
    validate_images,
)

log = logging.getLogger("gpushare.client.analysis")

CLIENT_VALIDATION_LIMIT = 3000
CLIENT_VALIDATION_SAMPLE = 1500


def analyze_dataset(
    root: Path,
    val_split: float = 0.15,
    test_split: float = 0.1,
    seed: int = 777,
) -> dict:
    """Scan a dataset folder without loading images into RAM."""
    root = Path(root)
    index = discover_dataset(root)
    all_files = [p for files in index.files_by_class.values() for p in files]
    if not all_files:
        raise ValueError(
            "No images found. Expected dataset/<class_name>/<images> with JPEG/PNG files."
        )

    if len(all_files) <= CLIENT_VALIDATION_LIMIT:
        candidates = list(all_files)
        sampled = False
    else:
        step = max(1, len(all_files) // CLIENT_VALIDATION_SAMPLE)
        candidates = all_files[::step][:CLIENT_VALIDATION_SAMPLE]
        sampled = True

    valid, invalid = validate_images(candidates)
    invalid_set = set(invalid)

    # Remove unreadable files from the index so counts stay truthful.
    if invalid_set:
        for name, files in index.files_by_class.items():
            index.files_by_class[name] = [p for p in files if p not in invalid_set]
        index.invalid_files.extend(invalid_set)

    train, val, test = index.split(val_split, test_split, seed)
    stats = dataset_statistics(index)

    previews: list[dict] = []
    rng = random.Random(seed)
    if index.classes:
        per_class = max(1, 12 // len(index.classes))
        for label, name in enumerate(index.classes):
            files = list(index.files_by_class.get(name, []))
            rng.shuffle(files)
            for path in files[:per_class]:
                previews.append({"path": str(path), "label": name, "index": label})
    previews = previews[:12]

    warnings: list[str] = []
    if sampled:
        warnings.append(
            f"Integrity check sampled {len(candidates)} of {len(all_files)} images "
            "(full scan is limited to 3000 files for responsiveness)."
        )
    if len(index.classes) > 200:
        warnings.append("More than 200 classes detected — this may be a nested dataset layout.")
    if invalid_set:
        warnings.append(f"{len(invalid_set)} unreadable image(s) detected and excluded.")

    return {
        "name": root.name,
        "root": str(root),
        "classes": list(index.classes),
        "class_counts": {k: len(v) for k, v in index.files_by_class.items()},
        "total_images": len(all_files),
        "valid_images": len(valid) if not sampled else len(all_files) - len(invalid_set),
        "invalid_images": len(invalid_set),
        "invalid_files": sorted(str(p) for p in invalid_set)[:300],
        "size_bytes": index.size_bytes,
        "train_count": len(train),
        "val_count": len(val),
        "test_count": len(test),
        "previews": previews,
        "warnings": warnings,
        "validation_sampled": sampled,
        **stats,
    }
