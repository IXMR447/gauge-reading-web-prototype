from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from .cli import load_calibration
from .reading import read_gauge
from .roboflow import decode_roboflow_masks, resolve_class_masks, write_mask_pngs
from .visualize import write_evidence_image


def main() -> None:
    parser = argparse.ArgumentParser(description="Decode Roboflow output and read one gauge.")
    parser.add_argument("--json", required=True, help="Roboflow prediction JSON")
    parser.add_argument("--config", required=True, help="Gauge calibration JSON")
    parser.add_argument("--image", help="Optional original image; defaults to a white canvas")
    parser.add_argument("--output", required=True, help="Output directory")
    args = parser.parse_args()

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_masks = decode_roboflow_masks(args.json)
    mask_paths = write_mask_pngs(raw_masks, output_dir / "masks")
    calibration = load_calibration(args.config)
    masks = resolve_class_masks(raw_masks, calibration.class_aliases)

    if args.image:
        image = cv2.imread(args.image, cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(args.image)
    else:
        height, width = masks["dial"].shape
        image = np.full((height, width, 3), 246, dtype=np.uint8)

    result = read_gauge(
        image.shape[:2],
        masks["dial"],
        masks["needle"],
        masks["ticks"],
        calibration,
    )
    (output_dir / "result.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_evidence_image(
        image,
        result,
        output_dir / "evidence.png",
        dial_mask=masks["dial"],
        needle_mask=masks["needle"],
        ticks_mask=masks["ticks"],
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    print("Masks:")
    for class_name, path in mask_paths.items():
        print(f"  {class_name}: {path}")


if __name__ == "__main__":
    main()

