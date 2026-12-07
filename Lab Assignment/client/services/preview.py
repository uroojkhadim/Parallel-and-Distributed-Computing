"""Image thumbnail loading for the dataset preview (OpenCV fast path, Pillow fallback)."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QImage

log = logging.getLogger("gpushare.client.preview")


def load_thumbnail(path: str | Path, size: int = 112) -> QImage | None:
    """Decode + downscale one image. Never raises: returns None on failure."""
    path = Path(path)
    try:
        import cv2
        import numpy as np

        data = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("cv2 could not decode image")
        height, width = image.shape[:2]
        scale = size / max(height, width)
        if scale < 1.0:
            image = cv2.resize(
                image,
                (max(1, int(width * scale)), max(1, int(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        rgb = rgb.copy()  # detach from the numpy buffer
        h, w, channels = rgb.shape
        qimage = QImage(rgb.data, w, h, channels * w, QImage.Format_RGB888).copy()
        return qimage
    except Exception:
        pass
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((size, size))
            data = img.tobytes("raw", "RGB")
            qimage = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
            return qimage.copy()
    except Exception as exc:
        log.debug("thumbnail failed for %s: %s", path, exc)
        return None
