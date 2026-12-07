"""Dataset discovery, validation, splitting and statistics."""

from __future__ import annotations

from shared.training.dataset import (
    dataset_statistics,
    discover_dataset,
    validate_images,
)
from tests.conftest import make_images


def test_discovery_counts_classes_and_images(tiny_dataset):
    index = discover_dataset(tiny_dataset)
    assert index.classes == ["cats", "dogs"]
    assert index.total_images == 12
    assert index.size_bytes > 0
    assert index.invalid_files == []


def test_validation_flags_corrupt_image(tiny_dataset):
    broken = tiny_dataset / "cats" / "broken.png"
    broken.write_bytes(b"not an image")
    valid, invalid = validate_images(tiny_dataset.rglob("*.png"))
    assert broken in invalid
    assert len(valid) == 12


def test_split_is_stratified_and_disjoint(tiny_dataset):
    index = discover_dataset(tiny_dataset)
    train, val, test = index.split(0.2, 0.2, seed=7)
    all_samples = train + val + test
    assert len(all_samples) == 12
    assert len({p for p, _ in all_samples}) == 12  # no overlap
    labels_train = {label for _, label in train}
    assert labels_train == {0, 1}
    assert len(val) >= 2 and len(test) >= 2


def test_statistics_report_dimensions(tiny_dataset):
    stats = dataset_statistics(discover_dataset(tiny_dataset))
    assert stats["min_width"] == 32
    assert stats["max_height"] == 32


def test_missing_folder_raises(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError):
        discover_dataset(tmp_path / "does-not-exist")
