"""Dataset indexing, validation and PyTorch Dataset implementations.

Datasets are never loaded into RAM: only file paths and labels are indexed.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from ..utils.archives import IMAGE_EXTENSIONS

IMAGE_SIZE_LIMIT = 40 * 1024 * 1024


@dataclass
class DatasetIndex:
    """Contents of an ImageFolder-style dataset."""

    root: Path
    classes: list[str] = field(default_factory=list)
    files_by_class: dict[str, list[Path]] = field(default_factory=dict)
    invalid_files: list[Path] = field(default_factory=list)
    size_bytes: int = 0

    @property
    def total_images(self) -> int:
        return sum(len(v) for v in self.files_by_class.values())

    @property
    def valid_images(self) -> int:
        return sum(len(v) for v in self.files_by_class.values())

    def samples(self) -> list[tuple[Path, int]]:
        out: list[tuple[Path, int]] = []
        for label, name in enumerate(self.classes):
            out.extend((path, label) for path in self.files_by_class[name])
        return out

    def split(
        self, val_split: float, test_split: float, seed: int
    ) -> tuple[list[tuple[Path, int]], list[tuple[Path, int]], list[tuple[Path, int]]]:
        """Stratified train/val/test split that always keeps >=1 image per class."""
        rng = random.Random(seed)
        train: list[tuple[Path, int]] = []
        val: list[tuple[Path, int]] = []
        test: list[tuple[Path, int]] = []
        for label, name in enumerate(self.classes):
            items = list(self.files_by_class[name])
            rng.shuffle(items)
            count = len(items)
            if count <= 1:
                train.extend((p, label) for p in items)
                continue
            n_val = max(1, int(round(count * val_split))) if count >= 3 else 0
            n_test = max(1, int(round(count * test_split))) if count >= 4 else 0
            if n_val + n_test >= count:
                n_test = 0
                n_val = max(1, count - 1)
            n_val = min(n_val, count - 1)
            n_test = min(n_test, count - n_val - 1)
            val.extend((p, label) for p in items[:n_val])
            test.extend((p, label) for p in items[n_val : n_val + n_test])
            train.extend((p, label) for p in items[n_val + n_test :])
        rng.shuffle(train)
        return train, val, test


def discover_dataset(root: Path) -> DatasetIndex:
    """Scan a dataset folder; every first-level subfolder is a class."""
    root = Path(root)
    index = DatasetIndex(root=root)
    if not root.exists():
        raise FileNotFoundError(f"dataset folder not found: {root}")

    class_dirs = sorted(
        [p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")],
        key=lambda p: p.name.lower(),
    )
    loose_images = [
        p for p in root.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    if not class_dirs and loose_images:
        class_dirs = [root]

    for class_dir in class_dirs:
        name = class_dir.name if class_dir != root else "unlabeled"
        files: list[Path] = []
        for file_path in sorted(class_dir.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            try:
                stat = file_path.stat()
            except OSError:
                index.invalid_files.append(file_path)
                continue
            index.size_bytes += stat.st_size
            if stat.st_size <= 0 or stat.st_size > IMAGE_SIZE_LIMIT:
                index.invalid_files.append(file_path)
                continue
            files.append(file_path)
        if files:
            index.classes.append(name)
            index.files_by_class[name] = files
    return index


def validate_images(paths: Iterable[Path], limit: int | None = None) -> tuple[list[Path], list[Path]]:
    """Verify decodability with Pillow; returns (valid, invalid)."""
    from PIL import Image

    valid: list[Path] = []
    invalid: list[Path] = []
    for idx, path in enumerate(paths):
        if limit is not None and idx >= limit:
            break
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                img.convert("RGB").load()
            valid.append(path)
        except Exception:
            invalid.append(path)
    return valid, invalid


def build_transforms(image_size: int, train: bool):
    from torchvision import transforms

    if train:
        return transforms.Compose(
            [
                transforms.RandomResizedCrop(image_size, scale=(0.7, 1.0)),
                transforms.RandomHorizontalFlip(),
                transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ]
        )
    return transforms.Compose(
        [
            transforms.Resize(int(image_size * 1.14)),
            transforms.CenterCrop(image_size),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )


class ImageListDataset:
    """torch.utils.data.Dataset over (path, label) pairs, decoded on demand."""

    def __init__(self, samples: Sequence[tuple[Path, int]], transform=None):
        self.samples = list(samples)
        self.transform = transform

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        from PIL import Image
        import torch

        last_error: Exception | None = None
        for attempt in range(min(len(self.samples), 8)):
            path, label = self.samples[(index + attempt) % len(self.samples)]
            try:
                with Image.open(path) as img:
                    image = img.convert("RGB")
                if self.transform is not None:
                    image = self.transform(image)
                else:
                    from torchvision import transforms

                    image = transforms.ToTensor()(image)
                return image, label
            except Exception as exc:  # corrupt image: skip to the next sample
                last_error = exc
                continue
        if last_error is not None:
            raise RuntimeError(f"could not decode any neighbouring image: {last_error}")
        raise RuntimeError("empty dataset")


def dataset_statistics(index: DatasetIndex) -> dict:
    """Image dimension statistics from a bounded sample (never full RAM load)."""
    from PIL import Image

    all_files = [p for files in index.files_by_class.values() for p in files]
    if not all_files:
        return {}
    step = max(1, len(all_files) // 300)
    sample = all_files[::step][:300]
    widths: list[int] = []
    heights: list[int] = []
    for path in sample:
        try:
            with Image.open(path) as img:
                widths.append(img.width)
                heights.append(img.height)
        except Exception:
            continue
    if not widths:
        return {}
    return {
        "min_width": min(widths),
        "min_height": min(heights),
        "max_width": max(widths),
        "max_height": max(heights),
        "avg_width": round(sum(widths) / len(widths), 1),
        "avg_height": round(sum(heights) / len(heights), 1),
    }
