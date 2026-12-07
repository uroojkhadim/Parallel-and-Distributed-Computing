"""Archive creation/extraction and hashing helpers.

All dataset archives arrive from the network, so extraction is restricted to
regular files inside the destination directory (no absolute paths, no `..`,
no symlinks/hardlinks, no device entries).
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Callable, Iterable, Optional

log = logging.getLogger("gpushare.archives")

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
CHUNK = 1024 * 1024


class UnsafeArchiveError(RuntimeError):
    """Raised when an archive would write outside its destination."""


def sha256_file(path: Path, progress: Optional[Callable[[int], None]] = None) -> str:
    digest = hashlib.sha256()
    total = 0
    with open(path, "rb") as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            digest.update(block)
            total += len(block)
            if progress is not None:
                progress(total)
    return digest.hexdigest()


def iter_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            yield Path(dirpath) / name


def create_dataset_zip(
    dataset_root: Path,
    archive_path: Path,
    progress: Optional[Callable[[int, int, str], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> tuple[int, str]:
    """Zip a dataset folder. Returns (size_bytes, sha256).

    JPEG/PNG payloads do not compress, so entries are stored instead of
    deflated: this keeps a 100k-image archive creation fast (I/O bound).
    """
    files = [p for p in iter_files(dataset_root) if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in files)
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_path.exists():
        archive_path.unlink()

    done = 0
    started = time.time()
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for path in files:
            if cancel is not None and cancel():
                raise InterruptedError("archive creation cancelled")
            arcname = Path(dataset_root.name) / path.relative_to(dataset_root)
            zf.write(path, arcname.as_posix())
            done += path.stat().st_size
            if progress is not None:
                elapsed = max(time.time() - started, 1e-6)
                progress(done, total_bytes, f"{done / elapsed / (1024 * 1024):.0f} MB/s")
    size = archive_path.stat().st_size
    checksum = sha256_file(archive_path)
    return size, checksum


def _is_within(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def _safe_member_path(dest: Path, member_name: str) -> Path:
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or normalized.startswith("../") or "/../" in normalized:
        raise UnsafeArchiveError(f"unsafe archive member: {member_name!r}")
    if len(normalized) > 1 and normalized[1] == ":":
        raise UnsafeArchiveError(f"absolute archive member: {member_name!r}")
    target = dest / normalized
    if not _is_within(dest, target):
        raise UnsafeArchiveError(f"archive member escapes destination: {member_name!r}")
    return target


def safe_extract_zip(
    archive_path: Path,
    dest: Path,
    progress: Optional[Callable[[int, int], None]] = None,
) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as zf:
        members = zf.infolist()
        total = sum(m.file_size for m in members) or 1
        done = 0
        for member in members:
            target = _safe_member_path(dest, member.filename)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            mode = (member.external_attr >> 16) & 0o170000
            if mode in (0o120000, 0o10000, 0o6000):  # symlink, fifo, device
                raise UnsafeArchiveError(f"unsupported archive member: {member.filename!r}")
            total_extracted = 0
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as source, open(target, "wb") as sink:
                while True:
                    block = source.read(CHUNK)
                    if not block:
                        break
                    sink.write(block)
                    total_extracted += len(block)
                    if total_extracted > max(member.file_size, 1) * 2 + CHUNK:
                        raise UnsafeArchiveError(
                            f"archive member {member.filename!r} exceeded its declared size"
                        )
            done += total_extracted
            if progress is not None:
                progress(done, total)
    return len(members)


def safe_extract_tar_gz(archive_path: Path, dest: Path) -> None:
    """Extract a .tar.gz produced by this project (used for model bundles)."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar.getmembers():
            if not (member.isfile() or member.isdir()):
                raise UnsafeArchiveError(f"unsupported tar member: {member.name!r}")
            _safe_member_path(dest, member.name)
        tar.extractall(dest, filter="data")


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
