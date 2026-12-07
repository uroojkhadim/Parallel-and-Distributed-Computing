"""Dataset preparation on the server: index, split and summarise received data."""

from __future__ import annotations

import json
from pathlib import Path

from shared.schemas.models import DatasetSummary
from shared.training.dataset import (
    DatasetIndex,
    dataset_statistics,
    discover_dataset,
    validate_images,
)

VALIDATION_FULL_LIMIT = 5000
VALIDATION_SAMPLE = 1500


def build_summary(
    root: Path,
    dataset_id: str = "",
    name: str = "",
    val_split: float = 0.15,
    test_split: float = 0.1,
    seed: int = 777,
) -> tuple[DatasetIndex, DatasetSummary]:
    """Scan a dataset folder and validate images (bounded sample for huge sets)."""
    index = discover_dataset(root)
    all_files = [p for files in index.files_by_class.values() for p in files]

    if len(all_files) <= VALIDATION_FULL_LIMIT:
        candidates = all_files
        sampled = False
    else:
        step = max(1, len(all_files) // VALIDATION_SAMPLE)
        candidates = all_files[::step][:VALIDATION_SAMPLE]
        sampled = True

    _, invalid = validate_images(candidates)
    invalid_set = {str(p) for p in invalid}

    warnings: list[str] = []
    if sampled:
        warnings.append(
            f"Image integrity was verified on a random sample of {len(candidates)} of "
            f"{len(all_files)} images (full verification above {VALIDATION_FULL_LIMIT} images is skipped "
            "to keep job submission responsive); unreadable files are skipped during training."
        )
    if not index.classes:
        warnings.append("No class folders were found. Expected dataset/<class>/<images>.")

    train, val, test = index.split(val_split, test_split, seed)
    stats = dataset_statistics(index)
    summary = DatasetSummary(
        dataset_id=dataset_id,
        name=name or root.name,
        root=str(root),
        total_images=len(all_files),
        valid_images=len(all_files) - len(invalid),
        invalid_images=len(invalid),
        classes=list(index.classes),
        class_counts={k: len(v) for k, v in index.files_by_class.items()},
        size_bytes=index.size_bytes,
        train_count=len(train),
        val_count=len(val),
        test_count=len(test),
        invalid_files=sorted(invalid_set)[:200],
        warnings=warnings,
        **stats,
    )
    return index, summary


def write_manifest(dataset_dir: Path, summary: DatasetSummary, original_filename: str = "") -> None:
    payload = summary.model_dump()
    payload["original_filename"] = original_filename
    (Path(dataset_dir) / "dataset.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def read_manifest(dataset_dir: Path) -> dict:
    path = Path(dataset_dir) / "dataset.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def normalise_extracted_root(extract_dir: Path) -> Path:
    """Flatten `archive.zip -> <top folder>/class/...` into one dataset root."""
    entries = [p for p in extract_dir.iterdir() if p.name != "__MACOSX"]
    dirs = [p for p in entries if p.is_dir()]
    files = [p for p in entries if p.is_file()]
    if len(dirs) == 1 and not files:
        return dirs[0]
    return extract_dir
