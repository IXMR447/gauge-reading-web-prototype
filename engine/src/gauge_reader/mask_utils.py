from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def load_binary_mask(path: str | Path, expected_shape: tuple[int, int] | None = None) -> np.ndarray:
    image = Image.open(path).convert("L")
    array = np.asarray(image)
    mask = array > 0
    if expected_shape is not None and mask.shape[:2] != expected_shape:
        mask = cv2.resize(
            mask.astype(np.uint8),
            (expected_shape[1], expected_shape[0]),
            interpolation=cv2.INTER_NEAREST,
        ).astype(bool)
    return mask


def largest_component(mask: np.ndarray, min_area: int = 1) -> np.ndarray:
    binary = (mask > 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        raise ValueError("Mask has no foreground pixels")
    index = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    area = int(stats[index, cv2.CC_STAT_AREA])
    if area < min_area:
        raise ValueError(f"Largest mask component is too small: {area}px")
    return labels == index


def clean_mask(mask: np.ndarray, min_area: int = 20) -> np.ndarray:
    binary = (mask > 0).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    return largest_component(binary, min_area=min_area)

