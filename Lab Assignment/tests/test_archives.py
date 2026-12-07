"""Archive integrity, resumable-safe extraction and traversal protection."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from shared.utils.archives import (
    UnsafeArchiveError,
    create_dataset_zip,
    safe_extract_zip,
    sha256_file,
)
from tests.conftest import make_images


def test_roundtrip_preserves_files(tmp_path):
    source = make_images(tmp_path / "dataset")
    archive = tmp_path / "dataset.zip"
    size, checksum = create_dataset_zip(source, archive)
    assert size == archive.stat().st_size
    assert checksum == sha256_file(archive)

    dest = tmp_path / "extracted"
    safe_extract_zip(archive, dest)
    files = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*.png"))
    assert len(files) == 12
    assert "dataset/cats/cats_00.png" in files


def test_zip_slip_is_rejected(tmp_path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escaped.txt", "nope")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()


def test_absolute_path_is_rejected(tmp_path):
    archive = tmp_path / "abs.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("C:/Windows/system32/evil.dll", "x")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")


def test_symlink_member_is_rejected(tmp_path):
    archive = tmp_path / "link.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        info = zipfile.ZipInfo("link")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "target")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")


def test_sha256_matches_hashlib(tmp_path):
    import hashlib

    path = Path(tmp_path) / "blob.bin"
    payload = b"gpushare" * 1000
    path.write_bytes(payload)
    assert sha256_file(path) == hashlib.sha256(payload).hexdigest()
