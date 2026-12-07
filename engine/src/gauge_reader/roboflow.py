from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pycocotools import mask as coco_mask


def decode_roboflow_masks(path: str | Path) -> dict[str, np.ndarray]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    record = data[0] if isinstance(data, list) else data
    predictions_block = record["predictions"]
    predictions_container = (
        predictions_block["predictions"]
        if isinstance(predictions_block, dict)
        else predictions_block
    )
    masks: dict[str, np.ndarray] = {}
    for prediction in predictions_container:
        class_name = str(prediction["class"])
        rle = prediction["rle_mask"]
        counts = rle["counts"]
        if isinstance(counts, str):
            counts = counts.encode("ascii")
        pixels = coco_mask.decode({"size": rle["size"], "counts": counts})
        masks[class_name] = pixels.astype(bool)
    return masks


def write_mask_pngs(masks: dict[str, np.ndarray], output_dir: str | Path) -> dict[str, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for class_name, mask in masks.items():
        path = output_dir / f"{class_name.replace(' ', '_')}.png"
        Image.fromarray(mask.astype(np.uint8) * 255).save(path)
        paths[class_name] = path
    return paths


def resolve_class_masks(
    masks: dict[str, np.ndarray],
    aliases: dict[str, list[str]],
) -> dict[str, np.ndarray]:
    resolved: dict[str, np.ndarray] = {}
    for role in ("dial", "needle", "ticks"):
        names = aliases.get(role, [role])
        found = next((masks[name] for name in names if name in masks), None)
        if found is None:
            raise KeyError(f"No mask found for {role}; available: {sorted(masks)}")
        resolved[role] = found
    return resolved

